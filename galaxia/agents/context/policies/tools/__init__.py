"""The policies' toolkit by its name before step 22 -- `galaxia.agents.context.policies.tools` -- kept for one release,
so a policy of one's own (a plugin, outside this repository) that imports it still loads. Nothing in Galaxia imports
it: the toolkit is galaxia.agents.context.policies.toolkit (its __init__ maps it). To be deleted with the release after
step 22.

Each old module imports as before, with the names it had: answers, boundary, history, ranking, segmentation and
summarize are the toolkit's own modules; the others, merged into the toolkit's, are made here of the names they had
(channel and cwd: toolkit.properties, their Property declarations the interface's standard ones; groups:
toolkit.type_groups, `Groups` being `TypeGroups`; tasks and turns: toolkit.history; sequences: toolkit.render; render:
toolkit.render, with RETENTION_LABELS, summarize.RETENTION; poller: the interface's SOURCE_PROPERTY; options and log,
as they were).
What step 22 deleted as never used is not here: history.merge, turns.turns_between, render.render_full,
groups.TYPES.
"""

import sys
import types
import warnings
from dataclasses import fields
from typing import Optional

from galaxia.agents.context.interface import event_types as _catalog
from galaxia.agents.context.policies.toolkit import (answers, boundary, history, properties, ranking, render,
                                                     segmentation, summarize, type_groups)

warnings.warn("galaxia.agents.context.policies.tools is galaxia.agents.context.policies.toolkit since step 22; "
              "the old name goes with the next release", DeprecationWarning, stacklevel=2)


def _warn(message: str) -> None:
    """tools.log's warn(): a line to stderr."""
    print(f"[galaxia.agents.context.policies] {message}", file=sys.stderr, flush=True)


def _config_from(config_cls, options: Optional[dict], llm=None):
    """tools.options' config_from(): `config_cls(**options)`, the model fields it has defaulting to `llm.model`.
    Raises ValueError on an option it has no field for."""
    options = dict(options or {})
    names = {f.name for f in fields(config_cls)}
    unknown = sorted(set(options) - names)
    if unknown:
        raise ValueError(f"{config_cls.__name__} has no {', '.join(unknown)}")
    model = getattr(llm, "model", None)
    base = {m: model for m in _MODELS if m in names} if model else {}
    return config_cls(**{**base, **options})


_MODELS = ("segment_model", "rank_model", "boundary_model")

#: The old modules made of the toolkit's names: {old module: {its name: what it is now}}.
_MADE = {
    "channel": {"CHANNEL": _catalog.CHANNEL, "CHANNEL_PROPERTY": _catalog.CHANNEL_PROPERTY,
                "channel_of": properties.channel_of, "of": properties.channel_filter},
    "cwd": {"CWD": _catalog.CWD, "CWD_PROPERTY": _catalog.CWD_PROPERTY, "cwd_of": properties.cwd_of,
            "same_place": properties.same_place},
    "poller": {"POLLER": _catalog.POLLER, "POLLER_PROPERTY": _catalog.SOURCE_PROPERTY},
    "groups": {"Groups": type_groups.TypeGroups, **{name: getattr(_catalog, name) for name in (
        "AGENT_MESSAGE", "AGENT_REASONING", "CONTEXT", "CONVERSATION", "TOOL_CALL", "TOOL_OUTPUT", "USER_MESSAGE")}},
    "tasks": {name: getattr(history, name) for name in ("Entry", "Task", "Turn", "task_turns", "full_entries",
                                                        "message_entries", "task_tokens", "locate")},
    "turns": {name: getattr(history, name) for name in ("Entry", "Turn", "messages", "by_turn")},
    "sequences": {"ends_inward": render.ends_inward},
    "render": {**{name: value for name, value in vars(render).items() if not name.startswith("_")},
               "RETENTION_LABELS": summarize.RETENTION},
    "options": {"MODELS": _MODELS, "config_from": _config_from},
    "log": {"warn": _warn},
}

for _name, _names in _MADE.items():
    _module = types.ModuleType(f"{__name__}.{_name}", f"{__name__}.{_name}: kept for one release (see {__name__}).")
    _module.__dict__.update(_names)
    sys.modules[_module.__name__] = _module
    globals()[_name] = _module
for _module in (answers, boundary, history, ranking, segmentation, summarize):
    _name = _module.__name__.rpartition(".")[2]
    sys.modules[f"{__name__}.{_name}"] = _module
    globals()[_name] = _module
