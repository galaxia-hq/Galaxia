"""The calls of `config`, the system tier's (definition.SYSTEM; DESIGN.md, "The end": Settings, a first party app): ag's
settings, its config.toml, as the Settings app shows and changes them -- each answered by AgentAPI, as the page's
routes (/api/settings ..., removed with the page's own settings) answered them: the agent layer reads and writes the
file (galaxia/agents/execution/runtime/config.py).

    config.read           AgentAPI's `config` (was GET /api/settings)
    config.model          AgentAPI's `set_model` (`api_base`, `key_env`: none left as they are, "" removed) -> the
                          settings, and `said`: what ag says it now runs on (POST /api/settings/model)
    config.defaults       AgentAPI's `set_defaults` -- `group` the group `ag` names by default (its `gatherer`)
    config.save           AgentAPI's `save_config` (POST /api/settings/file)

`config.look` is the page's own (`where` "panel": the page's look, kept in its browser): the compositor answers it for
the panel that asks, never the server. Each is `fn(c, args)`, c being calls.py's _Ctx: AgentAPI is `c.agents`; its
refusals (invalid: a model, policy or file ag would not take; refused: no config.toml yet, or it changed since it was
read) are the call's, by calls.py's `serve`."""

from typing import Any, Callable, Dict, List, Optional


def _text(a: dict, name: str) -> Optional[str]:
    """An optional parameter as AgentAPI takes it: None, not given (left as it is); else its text."""
    return None if a.get(name) is None else str(a[name])


def read(c: Any, a: dict) -> dict:
    return c.agents.config()


def model(c: Any, a: dict) -> dict:
    """The Gatherer's model set, as `ag model` sets it -> the settings, and what it runs on (`said`)."""
    got = c.agents.set_model(str(a["model"]), api_base=_text(a, "api_base"), key_env=_text(a, "key_env"))
    return {**c.agents.config(), "said": got.said}


def defaults(c: Any, a: dict) -> dict:
    pollers: Optional[List[str]] = None if a.get("pollers") is None else [str(p) for p in a["pollers"]]
    return c.agents.set_defaults(str(a["version"]), policy=_text(a, "policy"), pollers=pollers,
                                 gatherer=_text(a, "group"))


def save(c: Any, a: dict) -> dict:
    return c.agents.save_config(str(a["text"]), str(a["version"]))


CALLS: Dict[str, Callable[[Any, dict], Any]] = {
    "config.read": read,
    "config.model": model,
    "config.defaults": defaults,
    "config.save": save,
}
