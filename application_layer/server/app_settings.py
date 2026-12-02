"""What the reader chose for each app on the Apps page (features/apps/catalog.ts), each choice a key of the app's:

    "agent"     for an app that can have an agent of its own (its manifest's [agent] offered), whether opening it --
                its one entry in a group's "+ ⋯" menu, a new tab's "Or open", the Apps page's Open -- starts it with
                one (a new actor attached to it, app_agents.py's `start`) or on its own
    "on_task"   what "+" on an actor or a task does with it (app_policy.py): its manifest's `on_task`, unless chosen

    "settings"  the app's own settings, as its manifest declares them ([[settings]], galaxia_interface's Setting:
                protocol 1.2): {name: value}, each set by the reader on the Apps page, the app reading them
                (settings.get) and told of a change (its settings_changed handler)

    opens_with_agent(m)     for manifest `m`: True when it opens with an agent of its own -- the reader's choice, else
                            yes (an app that offers one is mostly used with it); False for an app that offers none
    choose(name, agent)     the reader's choice for app `name`, kept
    chosen(key)             {app: its value} of every app that has a choice `key`
    keep(name, key, value)  app `name`'s choice `key` kept as `value` (None: none kept, the app's own followed)
    values_of(m, config)    {name: value} of manifest `m`'s settings: each the reader's, else -- never set, and its
                            `from_config` naming a key of the home's config.toml that has a value it takes -- that value
                            (kept from then on as the reader's: config.toml no longer read for it), else its default.
                            `config`: AgentAPI's, the home's config.toml as the agent layer reads it (ag's file)
    set_values(m, values, config)
                            those of `values` kept, each checked against its declared type (ValueError: a name it does
                            not declare, a value it does not take) -> values_of(m, config) now

Kept in <home>/app_settings.json, {name: {"agent": bool, "on_task": str, "settings": {...}}}: a file of the
platform's own, not events or config.toml -- the choice is an app's, in no one gatherer, ag never reads it, and every
page (a browser's, the desktop app's) reads the same. This module alone reads and writes it. An app uninstalled keeps
its line, for when it is installed again."""

import json
import os
import threading
import tomllib
from typing import Any, Callable, Dict, Optional

from galaxia.agents.model.errors import AgentAPIError
from galaxia_interface.manifest import setting_value

from . import galaxia_home

SETTINGS = "settings"

_lock = threading.Lock()


def path() -> str:
    return galaxia_home.settings_file()


def _read() -> Dict[str, dict]:
    try:
        with open(path(), encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}


def opens_with_agent(m) -> bool:
    """Whether app manifest `m`, opened from a menu, starts with an agent of its own."""
    if not m.agent.offered:
        return False
    agent = _read().get(m.name, {}).get("agent")
    return agent if isinstance(agent, bool) else True


def choose(name: str, agent: bool) -> Dict[str, bool]:
    """App `name` opened with an agent of its own (`agent`), or on its own, from now on -> {agent}."""
    keep(name, "agent", bool(agent))
    return {"agent": bool(agent)}


def chosen(key: str) -> Dict[str, Any]:
    """{app: its value} of every app with a choice `key`."""
    return {name: v[key] for name, v in _read().items() if key in v}


def keep(name: str, key: str, value: Optional[Any]) -> None:
    """App `name`'s choice `key` kept as `value`; None: none kept (and the app's line gone, if it has no other)."""
    with _lock:
        got = _read()
        mine = got.setdefault(name, {})
        if value is None:
            mine.pop(key, None)
        else:
            mine[key] = value
        if not mine:
            del got[name]
        os.makedirs(os.path.dirname(path()), exist_ok=True)
        tmp = path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(got, fh, indent=1, sort_keys=True)
        os.replace(tmp, path())


def _config(key: str, config: Callable[[], Dict[str, Any]]) -> Any:
    """The home's config.toml's value at `key` ("<section>.<key>"), as `config` (AgentAPI's) has its text; None: none
    there."""
    section, _, name = key.partition(".")
    try:
        got = tomllib.loads(str(config().get("text") or "")).get(section)
    except (AgentAPIError, ValueError):
        return None
    return got.get(name) if isinstance(got, dict) else None


def values_of(m, config: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    """{name: value} of manifest `m`'s settings (module doc)."""
    kept = _read().get(m.name, {}).get(SETTINGS)
    kept = kept if isinstance(kept, dict) else {}
    out, carried = {}, {}
    for x in m.settings:
        if x.name in kept:
            try:
                out[x.name] = setting_value(x, kept[x.name])
                continue
            except ValueError:
                pass                                       # (a value its newer version no longer takes: its default)
        elif x.from_config:
            try:
                got = _config(x.from_config, config)
                if got is not None:
                    out[x.name] = carried[x.name] = setting_value(x, got)
                    continue
            except ValueError:
                pass
        out[x.name] = x.default
    if carried:                                            # taken from config.toml once: the reader's from now on
        keep(m.name, SETTINGS, {**kept, **carried})
    return out


def set_values(m, values: Dict[str, Any], config: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    """`values` kept as manifest `m`'s settings, each checked (module doc) -> all of them now."""
    if not isinstance(values, dict):
        raise ValueError("settings: {name: value}")
    checked = {}
    for name, value in values.items():
        x = m.setting(name)
        if x is None:
            raise ValueError(f"{name}: not a setting of {m.label}")
        checked[name] = setting_value(x, value)
    values_of(m, config)                                   # (config.toml's taken first, where it is the first time)
    kept = _read().get(m.name, {}).get(SETTINGS)
    keep(m.name, SETTINGS, {**(kept if isinstance(kept, dict) else {}), **checked})
    return values_of(m, config)
