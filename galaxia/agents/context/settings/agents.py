"""The agent layer's own settings in config.toml, typed (the model's settings.py: AgentSettings, StartSettings,
HarnessSection), and the file whole as AgentAPI's `config` shows it and its writes change it (DESIGN.md, "Step 20c":
settings read in one place; 3.11). Read from the file by files.py alone; standard library and the model only.

Each reader reads the file anew at each call, as it always has, so a change applies without a restart: an agent's
start (`agents`: its folder trusted; what a message opens), the harnesses a start offers (`listed`), a launch's
harness (`harness_sections`), `ag`'s own run (`cli`), AgentAPI's `config`.

Named as step 21's home move will name the sections, read from today's keys here (KEYS).

    agents(home)                 [platform]: AgentSettings -- its defaults where the file cannot be read or is not TOML
    harness_sections(home)       [cli.harnesses], {name: HarnessSection} -- None where there is no file or no [cli]
                                 (every built-in harness, its defaults); ConfigError where it cannot be read, is not
                                 TOML, or is not a table of tables
    listed(home, names)          of `names`, the harnesses whose section there is, {name: HarnessSection} -- every one,
                                 its section empty, where there is no file or no [cli]; None where it cannot be read or
                                 is not TOML (none runs)
    cli(path)                    `ag`'s: [cli] and its harnesses, (StartSettings, {name: HarnessSection}) -- none where
                                 there is no file; ConfigError where it is not TOML, or not shaped as they must be
    cli_written(path)            whether the file has a [cli] (`ag` adds one where it has none)
    view(path, env)              the file as AgentAPI's `config` answers it: its text, `version`, why it does not parse,
                                 what it says
    set_defaults(path, version, policy, pollers, group), save(path, text, version)   AgentAPI's writes
"""

import hashlib
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple, cast

from galaxia.agents.model.settings import AgentSettings, HarnessSection, StartSettings

from . import files
from .errors import BadSetting, ConfigError
from .text import set_key

#: Today's keys of the agent layer's settings, by the names step 21's home move gives them (3.11): the one place they
#: are mapped.
KEYS = {
    "agents": "platform",                       # [agents]               <- [platform]
    "agents.trust_folders": "platform.trust_folders",
    "agents.chat": "platform.chat",
    "start": "cli",                             # [start]                <- [cli]
    "start.group": "cli.gatherer",              # its `group`            <- [cli] gatherer
    "harnesses": "cli.harnesses",               # [harnesses.<name>]     <- [cli.harnesses.<name>]
}
#: The group names the agent layer takes ("." one per session).
GROUP_NAME = re.compile(r"[A-Za-z0-9._-]+")


def agents(home: str) -> AgentSettings:
    try:
        cfg = files.load(files.config_file(home))
    except (OSError, ValueError):
        return AgentSettings()
    return AgentSettings.of(cfg.get("platform"))


def _tables(value: Any) -> bool:
    return isinstance(value, dict) and all(isinstance(e, dict) for e in cast(Dict[str, Any], value).values())


def harness_sections(home: str) -> Optional[Dict[str, HarnessSection]]:
    path = files.config_file(home)
    try:
        cli_ = files.load(path).get("cli")
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    if not isinstance(cli_, dict):
        return None
    harnesses: Any = cast(Dict[str, Any], cli_).get("harnesses") or {}
    if not _tables(harnesses):
        raise ConfigError(f"{path}: [cli.harnesses] is not a table of tables")
    return {name: HarnessSection(name, dict(entry)) for name, entry in cast(Dict[str, Dict[str, Any]], harnesses).items()}


def listed(home: str, names: Sequence[str]) -> Optional[Dict[str, HarnessSection]]:
    try:
        cli_ = files.load(files.config_file(home)).get("cli")
    except FileNotFoundError:
        cli_ = None
    except (OSError, ValueError):
        return None
    entries: Any = {name: cast(Dict[str, Any], {}) for name in names} if not isinstance(cli_, dict) \
        else cast(Dict[str, Any], cli_).get("harnesses")
    out: Dict[str, HarnessSection] = {}
    for name in names:
        entry = cast(Dict[str, Any], entries).get(name) if isinstance(entries, dict) else None
        if isinstance(entry, dict):
            out[name] = HarnessSection(name, cast(Dict[str, Any], entry))
    return out


def _read(path: str) -> Dict[str, Any]:
    """The file parsed; {} where there is none; ConfigError where it is not TOML."""
    if not files.exists(path):
        return {}
    try:
        return files.load(path)
    except files.NotToml as exc:
        raise ConfigError(f"{path}: {exc}") from exc


def cli_written(path: str) -> bool:
    return "cli" in _read(path)


def cli(path: str) -> Tuple[StartSettings, Dict[str, HarnessSection]]:
    cli_: Any = _read(path).get("cli") or {}
    if not isinstance(cli_, dict):
        raise ConfigError(f"{path}: [cli] is not a table")
    table = cast(Dict[str, Any], cli_)
    harnesses: Any = table.get("harnesses") or {}
    if not _tables(harnesses):
        raise ConfigError(f"{path}: [cli.harnesses] is not a table of tables")
    start = StartSettings(table["gatherer"]) if "gatherer" in table else StartSettings()
    return start, {name: HarnessSection(name, dict(entry)) for name, entry in cast(Dict[str, Dict[str, Any]], harnesses).items()}


# ---------------------------------------------------------------- the file whole: AgentAPI's config, set_defaults, save_config


def version(source: str) -> str:
    """A text's version: what a write is checked against (the file not changed since it was read)."""
    return hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]


def _table(cfg: Any, key: str) -> Dict[str, Any]:
    t = cast(Dict[str, Any], cfg).get(key) if isinstance(cfg, dict) else None
    return cast(Dict[str, Any], t) if isinstance(t, dict) else {}


def view(path: str, env: Dict[str, str]) -> Dict[str, Any]:
    """The settings as the page shows them: the file's text and `version`, and what it says, read -- `error` when it
    does not parse; `env`, the variables that override the model's settings in the file. `exists` is False before ag
    first ran here."""
    source = files.text(path)
    out: Dict[str, Any] = {"path": path, "exists": source is not None, "text": source or "",
                           "version": version(source or ""), "error": "", "env": env}
    try:
        cfg = files.parse(source or "")
    except files.NotToml as exc:
        cfg, out["error"] = {}, str(exc)
    pol, pol_ = _table(cfg, "policies"), _table(cfg, "pollers")
    llm = _table(pol, "llm")
    out["llm"] = {"model": str(llm.get("model") or ""),
                  "api_base": str(llm.get("api_base") or llm.get("url") or ""),
                  "key_env": str(llm.get("key_env") or "")}
    out["policies"] = {"default": str(pol.get("default") or ""), "available": sorted(_table(pol, "available"))}
    pollers: Any = pol_.get("default")
    out["pollers"] = {"default": [str(p) for p in cast(List[Any], pollers)] if isinstance(pollers, list) else [],
                      "available": sorted(_table(pol_, "available"))}
    cli_ = _table(cfg, "cli")
    out["cli"] = {"gatherer": str(cli_.get("gatherer") or ""),
                  "harnesses": {name: {k: v for k, v in cast(Dict[str, Any], entry).items()
                                       if isinstance(v, (str, int, float, bool, list))}
                                for name, entry in _table(cli_, "harnesses").items() if isinstance(entry, dict)}}
    return out


def _write(path: str, source: str, at: str) -> None:
    """config.toml written as `source`, when it still is what the page read (`at`, its version) and `source` parses."""
    if version(files.text(path) or "") != at:
        raise ConfigError("config.toml changed since it was loaded. Reload and try again.")
    problem = files.problem(source)
    if problem:
        raise BadSetting(f"not saved because the file doesn't parse: {problem}")
    files.write_beside(path, source, ".platform")


def set_defaults(path: str, at: str, policy: Optional[str] = None, pollers: Optional[List[str]] = None,
                 group: Optional[str] = None) -> None:
    """[policies] default, [pollers] default, [cli] gatherer: each given set, the rest of the file kept."""
    source = files.text(path)
    if source is None:
        raise ConfigError("there is no config.toml yet. Set the model first or run ag once.")
    now = view(path, {})
    source = now["text"]
    if policy is not None:
        if policy not in now["policies"]["available"]:
            raise BadSetting(f"no policy {policy!r} among [policies.available]")
        source = set_key(source, "policies", "default", policy)
    if pollers is not None:
        unknown = [p for p in pollers if p not in now["pollers"]["available"]]
        if unknown:
            raise BadSetting(f"no poller {', '.join(unknown)} among [pollers.available]")
        source = set_key(source, "pollers", "default", list(pollers))
    if group is not None:
        group = group.strip()
        if group != "." and not GROUP_NAME.fullmatch(group):
            raise BadSetting("a gatherer name can only contain letters, digits, '.', '_' and '-' (or \".\" for one per session)")
        source = set_key(source, "cli", "gatherer", group)
    _write(path, source, at)


def save(path: str, source: str, at: str) -> None:
    """config.toml replaced by `source`, as the reader edited it."""
    _write(path, source if source.endswith("\n") else source + "\n", at)
