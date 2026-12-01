"""AgentAPI through JSON, in one process (DESIGN.md, "Plan", stage 7): every call's arguments go as JSON to a
LocalAgentAPI and its answer comes back as JSON, as they will go over ~/.galaxia/agent.sock once the agent layer runs as its
own process. What works through it works over the socket: nothing live crosses -- no object, context manager, lock or
hub -- only what JSON holds.

    Loopback(local)     an AgentAPI over a LocalAgentAPI: each call made a JSON line, which its `_serve` (the agent
                        layer's side) answers with JSON lines
    chosen(local)       the AgentAPI the platform reaches its agent side by: `local` itself, or, with
                        GALAXIA_AGENT_API=loopback in the environment, a Loopback over it
    CALLS               the calls it answers: those AgentAPI's data says are served (calls.py's, generated from
                        data/agent_api.json: AgentAPI's and DESIGN.md's transitional ones), no other

A call goes as {"call": its name, "args": {name: value}}, each value as its parameter's type has it in JSON (model/plain.py's
`plain`), and is made again of that type on the other side (`typed`) -- its parameters and answer as the data declares
them (calls.py's CALLS). Its answer is {"value": ...}, or an error, {"error": its kind, "message", "details"}
(errors.py) -- one the agent layer did not mean to raise as {"error": "error", "message": its text, "raised": its
type's name}, raised here as AgentAPIError. A feed (`rings`, ...) answers {"feed": true}, then each of its items as it
comes, as a socket streams them: here an iterator of them. A dict whose keys are not text is refused (TypeError): JSON
would make them text, and the other side would read them so.
"""

import collections.abc
import json
import os
from typing import Any, Dict, Iterator

from .calls import CALLS as DECLARED, Calls
from galaxia.agents.model.errors import AgentAPIError, Invalid
from galaxia.agents.model.plain import plain, typed

ENV = "GALAXIA_AGENT_API"           # "loopback": the platform's agent side reached through JSON (`chosen`)
LOOPBACK = "loopback"

CALLS = frozenset(DECLARED)


def arguments(name: str, asked: Dict[str, Any]) -> Dict[str, Any]:
    """A call's arguments, as JSON gave them ({name: value}), made their declared types again: those it takes alone
    (Invalid for another)."""
    kinds = DECLARED[name].kinds()
    unknown = sorted(set(asked) - set(kinds))
    if unknown:
        raise Invalid(f"{name} takes no {', '.join(unknown)}")
    return {key: typed(kinds[key], value) for key, value in asked.items()}


def answer_type(name: str) -> Any:
    """What a call answers -- of a feed, each item -- as its data declares it."""
    return DECLARED[name].returns


def _text_keys(value: Any, where: str) -> None:
    """TypeError if a dict in `value` (as `plain` made it) has a key that is not text (module doc)."""
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{where}: a dict's key {key!r} is not text, as JSON's must be")
            _text_keys(item, where)
    elif isinstance(value, list):
        for item in value:
            _text_keys(item, where)


def _dumps(value: Any, where: str) -> str:
    made = plain(value)
    _text_keys(made, where)
    return json.dumps(made, allow_nan=False)


def _failure(exc: BaseException) -> Dict[str, Any]:
    if isinstance(exc, AgentAPIError):
        return exc.to_dict()
    return {"error": AgentAPIError.kind, "message": str(exc), "details": {}, "raised": type(exc).__name__}


class Loopback(Calls):
    """AgentAPI over a LocalAgentAPI, each call through JSON (module doc): the generated calls (calls.py's `Calls`), each
    answered by `_call`. The local API is the agent layer's side: nothing here hands it, or anything of it, to the
    caller."""

    def __init__(self, local):
        self._local = local

    # -- the caller's side ------------------------------------------------------------------------------------------

    def _call(self, name: str, args: Dict[str, Any]):
        lines = self._serve(_dumps({"call": name, "args": args}, f"{name}'s arguments"))
        first = json.loads(next(lines))
        if "error" in first:
            raise AgentAPIError.from_dict(first)
        kind = answer_type(name)
        if first.get("feed"):
            return self._items(lines, kind)
        return typed(kind, first["value"])

    @staticmethod
    def _items(lines: Iterator[str], kind: Any) -> Iterator[Any]:
        for line in lines:
            got = json.loads(line)
            if "error" in got:
                raise AgentAPIError.from_dict(got)
            yield typed(kind, got["value"])

    # -- the agent layer's side ---------------------------------------------------------------------------------------

    def _serve(self, request: str) -> Iterator[str]:
        """A call, a JSON line, made of the local API: its answer's JSON lines -- one, its value or its error; or, a
        feed, {"feed": true}, then each item's, as it comes (as a socket streams them). Named apart from every call
        (AgentAPI's `answer` among them), which the caller's side answers by name."""
        asked = json.loads(request)
        name = asked.get("call")
        if name not in CALLS:
            yield json.dumps(_failure(AgentAPIError(f"no call {name!r}")))
            return
        try:
            value = getattr(self._local, name)(**arguments(name, asked.get("args") or {}))
            line = None if isinstance(value, collections.abc.Iterator) else _dumps({"value": value}, f"{name}'s answer")
        except Exception as exc:  # noqa: BLE001 - every error goes back as JSON, as over the socket
            yield json.dumps(_failure(exc))
            return
        if line is not None:
            yield line
            return
        yield json.dumps({"feed": True})
        try:
            for item in value:
                yield _dumps({"value": item}, f"{name}'s item")
        except Exception as exc:  # noqa: BLE001
            yield json.dumps(_failure(exc))
        finally:
            close = getattr(value, "close", None)
            if close is not None:
                close()


def _through_json() -> bool:
    return os.environ.get(ENV, "").strip().lower() == LOOPBACK


def chosen(local):
    """`local`, or a Loopback over it with GALAXIA_AGENT_API=loopback (module doc)."""
    return Loopback(local) if _through_json() else local

