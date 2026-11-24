"""AgentAPI through JSON, in one process (DESIGN.md, "Plan", stage 7): every call's arguments go as JSON to a
LocalAgentAPI and its answer comes back as JSON, as they will go over ~/.ag/agent.sock once the agent layer runs as its
own process. What works through it works over the socket: nothing live crosses -- no object, context manager, lock or
hub -- only what JSON holds. And the other way, the application's live documents as the agent layer is given them at
build (documents.py's Documents), which its branches call: through JSON too, as the calls the daemon will make of the
application over the socket.

    Loopback(local)     an AgentAPI over a LocalAgentAPI: each call made a JSON line, which its `_serve` (the agent
                        layer's side) answers with JSON lines
    chosen(local)       the AgentAPI the dashboard reaches its agent side by: `local` itself, or, with
                        GALAXIA_AGENT_API=loopback in the environment, a Loopback over it
    CALLS               the calls it answers: AgentAPI's and DESIGN.md's transitional ones (LocalAgentAPI's), no other
    DocumentsLoopback(docs)   the application's documents through JSON: each call made a JSON line, which its `_serve`
                        (the application's side) answers with one
    chosen_documents(docs)    the documents the dashboard builds its agent side with: `docs` itself, or, with
                        GALAXIA_AGENT_API=loopback, a DocumentsLoopback over them
    DOCUMENT_CALLS      the calls it answers: Documents's, no other

A call goes as {"call": its name, "args": {name: value}}, each value as its parameter's type has it in JSON (types.py's
`plain`), and is made again of that type on the other side (`typed`). Its answer is {"value": ...}, or an error,
{"error": its kind, "message", "details"} (errors.py) -- one the agent layer did not mean to raise as {"error": "error",
"message": its text, "raised": its type's name}, raised here as AgentAPIError. A feed (`rings`, ...) answers
{"feed": true}, then each of its items as it comes, as a socket streams them: here an iterator of them. A dict whose
keys are not text is refused (TypeError): JSON would make them text, and the other side would read them so. A call of
the documents goes the same way, its errors by their kind: {"error": "document"} a DocumentError, {"error": "moved"}
Moved (the document moved on from the version a merge was made against), any other {"error": "error"}, raised as a
RuntimeError with its text.
"""

import collections.abc
import functools
import inspect
import json
import os
import typing
from typing import Any, Dict, Iterator

from .documents import DocumentError, Documents, Moved
from .errors import AgentAPIError
from .types import plain, typed

ENV = "GALAXIA_AGENT_API"           # "loopback": the dashboard's agent side reached through JSON (`chosen`)
LOOPBACK = "loopback"


def _declared(kind) -> Dict[str, Any]:
    """{name: its function} of every call `kind` declares (none private)."""
    return {name: fn for name, fn in inspect.getmembers(kind, inspect.isfunction) if not name.startswith("_")}


def _calls() -> Dict[str, Any]:
    """{name: LocalAgentAPI's method} of every call: AgentAPI's and the transitional ones (test_agent_api checks that
    LocalAgentAPI has no others)."""
    from .local import LocalAgentAPI
    return _declared(LocalAgentAPI)


_DECLARED = _calls()            # each call as LocalAgentAPI declares it: its parameters, their types, its answer's
CALLS = frozenset(_DECLARED)
_DOCUMENTS_DECLARED = _declared(Documents)      # each call of the documents, as documents.py declares it
DOCUMENT_CALLS = frozenset(_DOCUMENTS_DECLARED)


@functools.lru_cache(maxsize=None)
def _hints_of(declared) -> Dict[str, Any]:
    """The declared types of a call's parameters and answer ("return")."""
    return typing.get_type_hints(declared)


def _hints(name: str) -> Dict[str, Any]:
    return _hints_of(_DECLARED[name])


@functools.lru_cache(maxsize=None)
def _signature_of(declared) -> inspect.Signature:
    return inspect.signature(declared)


def _signature(name: str) -> inspect.Signature:
    """An AgentAPI call's signature, by its name (the socket client's, client.py, binds its arguments by it)."""
    return _signature_of(_DECLARED[name])


def _request(declared, name: str, args: tuple, kwargs: Dict[str, Any]) -> str:
    """The call `name` with these arguments, as a JSON line: {"call", "args": {name: value}}, each by its type."""
    bound = _signature_of(declared).bind(None, *args, **kwargs)        # (`self`: the other side's own)
    arguments = dict(list(bound.arguments.items())[1:])
    return _dumps({"call": name, "args": arguments}, f"{name}'s arguments")


def _arguments(declared, asked: Dict[str, Any]) -> Dict[str, Any]:
    """A call's arguments, as JSON gave them, made their declared types again."""
    hints = _hints_of(declared)
    return {key: typed(hints.get(key, Any), value) for key, value in (asked.get("args") or {}).items()}


def _item_type(kind: Any) -> Any:
    """What one item of a feed is: X of Iterator[X] (or List[X]); Any where it does not say."""
    args = typing.get_args(kind)
    return args[0] if args else Any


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


class Loopback:
    """AgentAPI over a LocalAgentAPI, each call through JSON (module doc). The local API is the agent layer's side:
    nothing here hands it, or anything of it, to the caller."""

    def __init__(self, local):
        self._local = local

    # -- the caller's side ------------------------------------------------------------------------------------------

    def __getattr__(self, name: str):
        if name.startswith("_") or name not in CALLS:
            raise AttributeError(f"AgentAPI has no call {name!r}")

        def call(*args, **kwargs):
            return self._call(name, args, kwargs)
        call.__name__ = call.__qualname__ = name
        return call

    def _call(self, name: str, args: tuple, kwargs: Dict[str, Any]):
        lines = self._serve(_request(_DECLARED[name], name, args, kwargs))
        first = json.loads(next(lines))
        if "error" in first:
            raise AgentAPIError.from_dict(first)
        kind = _hints(name).get("return", Any)
        if first.get("feed"):
            return self._items(lines, _item_type(kind))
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
            value = getattr(self._local, name)(**_arguments(_DECLARED[name], asked))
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


# -- the other way: the application's documents, as the agent layer's branches call them ------------------------------

_DOCUMENT_ERRORS = {"document": DocumentError, "moved": Moved}


def _document_failure(exc: BaseException) -> Dict[str, Any]:
    kind = "moved" if isinstance(exc, Moved) else "document" if isinstance(exc, DocumentError) else "error"
    return {"error": kind, "message": str(exc), "raised": type(exc).__name__}


class DocumentsLoopback:
    """The application's documents (documents.py's Documents) as the agent layer is given them, each call through JSON
    (module doc). The documents are the application's side: nothing here hands them, or anything of them -- a document,
    its lock -- to the agent layer."""

    def __init__(self, docs):
        self._docs = docs

    # -- the agent layer's side -------------------------------------------------------------------------------------

    def __getattr__(self, name: str):
        if name.startswith("_") or name not in DOCUMENT_CALLS:
            raise AttributeError(f"the documents have no call {name!r}")

        def call(*args, **kwargs):
            return self._call(name, args, kwargs)
        call.__name__ = call.__qualname__ = name
        return call

    def _call(self, name: str, args: tuple, kwargs: Dict[str, Any]):
        declared = _DOCUMENTS_DECLARED[name]
        answer = json.loads(self._serve(_request(declared, name, args, kwargs)))
        if "error" in answer:
            raise _DOCUMENT_ERRORS.get(answer["error"], RuntimeError)(answer.get("message", ""))
        return typed(_hints_of(declared).get("return", Any), answer["value"])

    # -- the application's side -------------------------------------------------------------------------------------

    def _serve(self, request: str) -> str:
        """A call, a JSON line, made of the application's documents: its answer's JSON line, its value or its error."""
        asked = json.loads(request)
        name = asked.get("call")
        if name not in DOCUMENT_CALLS:
            return json.dumps({"error": "error", "message": f"no call {name!r}", "raised": ""})
        try:
            value = getattr(self._docs, name)(**_arguments(_DOCUMENTS_DECLARED[name], asked))
            return _dumps({"value": value}, f"{name}'s answer")
        except Exception as exc:  # noqa: BLE001 - every error goes back as JSON, as over the socket
            return json.dumps(_document_failure(exc))


def _through_json() -> bool:
    return os.environ.get(ENV, "").strip().lower() == LOOPBACK


def chosen(local):
    """`local`, or a Loopback over it with GALAXIA_AGENT_API=loopback (module doc)."""
    return Loopback(local) if _through_json() else local


def chosen_documents(docs):
    """`docs`, or a DocumentsLoopback over them with GALAXIA_AGENT_API=loopback (module doc)."""
    return DocumentsLoopback(docs) if _through_json() else docs
