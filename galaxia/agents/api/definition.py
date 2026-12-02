"""AgentAPI described as data (DESIGN.md, "AgentAPI"): data/agent_api.json -- its format data/agent_api.schema.json --
every call the application makes of the agent layer (AgentAPI's, those still to be served among them, and the
transitional ones), the types they take and answer, the errors, and what crosses the other way: the services the
application registers, which the daemon calls back (callbacks.py), the events it tells, and the daemon's own calls. As
the app interface is (galaxia_interface's data/definition.json): the data is the source, read by any language -- a
TypeScript client of the daemon (step 15) as it is.

What is made of it, and what is held to it:

    calls.py, types.py       GENERATED (`python -m galaxia.agents.api.generate`; `--check`, and tests/test_agent_api.py,
                             fail when stale): the AgentAPI Protocol, the client's calls (`Calls`: the loopback's and
                             the socket client's), and the tables the loopback, the client and the daemon type each
                             call's arguments and answer by (CALLS, CALLBACKS, TOLD, AWAY, DAEMON); every type of the
                             wire (types.py)
    written by hand, checked LocalAgentAPI's calls (what is served: each one's parameters, defaults and types),
                             errors.py's errors, the services' interfaces (model/ports.py's Application and
                             ContributionsProvider): tests/test_agent_api.py

The runtime reads calls.py alone; this module's `load` is the generator's and the checks'. Standard library only.

A type is named by an expression:

    "string" "integer" "number" "boolean" "null" "any" "bytes" (base64 text in JSON) "object" (a JSON object of the
    shape its doc says), or a type of `types` by its name (an alias, an enum, a record, a union of records)
    {"list": T}  {"tuple": [T, ...]}  {"map": T} (keys text)  {"optional": T} (T, or null)
    {"either": [T, ...]} (one of them, told apart by its shape: a read's answer, or its Failed)

A record is a dataclass (an object of its fields, made a value of its class each side: generated into types.py), or --
`"dict": true` -- a JSON object read as the object it is (a dict in Python: a TypedDict, generated into types.py), whose fields
marked `"optional": true` may be left out (never null, unless their type says so). A dict record's fields are in the
order its answer gives them; its `extra`, the type of any other key it may have (an older form's, named by an app).

    Param, Call, REQUIRED    a call's parameters and answer as Python takes them (calls.py's tables): each
                             parameter's name, Python type, default (REQUIRED: none) and whether it is named alone
                             (keyword-only); the answer's type -- of each item, for a feed
    load()                   the data, as the file has it
    python(expr, where)      a type expression as a Python annotation's text: "param" (a list a Sequence), "answer"
    expression(annotation)   a Python annotation as a type expression: what a check compares with the data's (a
                             Sequence, a List or a Tuple of any length all {"list": ...}, a Mapping a "map", Dict[str,
                             Any] and dict "object"; AgentId and Version are str and int at run time: "string",
                             "integer")
    plain_expression(expr, types)   an expression with each alias (AgentId, Version) made what it names, and a
                             union of records spelled out, as `expression` says them
    check(value, expr)       what a JSON value (as the wire carries it) has that `expr` does not say: [] for none -- a
                             record's every field there but those that may be left out, no field it does not name
"""

import collections.abc
import dataclasses
import enum
import functools
import json
import os
import typing
from dataclasses import dataclass
from typing import Any, Dict, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "agent_api.json")
SCHEMA = os.path.join(HERE, "data", "agent_api.schema.json")

PRIMITIVES = {"string": "str", "integer": "int", "number": "float", "boolean": "bool", "null": "None", "any": "Any",
              "bytes": "bytes", "object": "Dict[str, Any]"}


class _Required:
    def __repr__(self) -> str:
        return "REQUIRED"


REQUIRED: Any = _Required()      # a parameter with no default


@dataclass(frozen=True)
class Param:
    name: str
    kind: Any                    # its Python type, which `typed` makes its JSON value of
    default: Any = REQUIRED
    keyword: bool = False        # named alone (keyword-only)


@dataclass(frozen=True)
class Call:
    name: str
    params: Tuple[Param, ...] = ()
    returns: Any = None          # the answer's Python type; a feed's (`feed`): each item's
    feed: bool = False

    def kinds(self) -> Dict[str, Any]:
        """{parameter: its type}."""
        return {p.name: p.kind for p in self.params}

    def bind(self, args: Tuple[Any, ...], kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """The arguments of a call made in Python, by name, as Python would bind them to its parameters -- those
        given alone (none filled in by its defaults). TypeError as Python's for what does not bind."""
        out: Dict[str, Any] = {}
        positional = [p for p in self.params if not p.keyword]
        if len(args) > len(positional):
            raise TypeError(f"{self.name}() takes {len(positional)} positional arguments but {len(args)} were given")
        for p, value in zip(positional, args):
            out[p.name] = value
        names = {p.name for p in self.params}
        for key, value in kwargs.items():
            if key not in names:
                raise TypeError(f"{self.name}() got an unexpected keyword argument {key!r}")
            if key in out:
                raise TypeError(f"{self.name}() got multiple values for argument {key!r}")
            out[key] = value
        missing = [p.name for p in self.params if p.default is REQUIRED and p.name not in out]
        if missing:
            raise TypeError(f"{self.name}() missing required arguments: {', '.join(missing)}")
        return out


@functools.lru_cache(maxsize=None)
def load() -> Dict[str, Any]:
    """The data, as data/agent_api.json has it."""
    with open(DATA, encoding="utf-8") as fh:
        return json.load(fh)


def python(expr: Any, where: str = "answer") -> str:
    """A type expression as a Python annotation's text (module doc)."""
    if isinstance(expr, str):
        return PRIMITIVES.get(expr, expr)
    if "optional" in expr:
        return f"Optional[{python(expr['optional'], where)}]"
    if "list" in expr:
        return f"{'Sequence' if where == 'param' else 'List'}[{python(expr['list'], where)}]"
    if "tuple" in expr:
        return f"Tuple[{', '.join(python(e, where) for e in expr['tuple'])}]"
    if "map" in expr:
        return f"Dict[str, {python(expr['map'], where)}]"
    if "either" in expr:
        return f"Union[{', '.join(python(e, where) for e in expr['either'])}]"
    raise ValueError(f"not a type expression: {expr!r}")


def expression(kind: Any) -> Any:
    """A Python annotation as a type expression (module doc). ValueError for one the data has no expression of."""
    simple = {str: "string", int: "integer", float: "number", bool: "boolean", bytes: "bytes", dict: "object",
              type(None): "null", typing.Any: "any"}
    if kind in simple:
        return simple[kind]
    origin, args = typing.get_origin(kind), typing.get_args(kind)
    if origin is typing.Union:
        inner = [a for a in args if a is not type(None)]
        if len(inner) == 1 and len(args) == 2:
            return {"optional": expression(inner[0])}
        if all(_is_typeddict(a) for a in inner):            # told apart by their shapes: a dict record's `either`
            return {"either": [expression(a) for a in inner]}
        return {"union": [expression(a) for a in inner]}
    if origin in (list, collections.abc.Sequence, collections.abc.Iterator):
        return {"list": expression(args[0]) if args else "any"}
    if origin is tuple:
        if len(args) == 2 and args[1] is Ellipsis:
            return {"list": expression(args[0])}
        return {"tuple": [expression(a) for a in args]}
    if origin in (dict, collections.abc.Mapping):
        return "object" if not args or args[1] is typing.Any else {"map": expression(args[1])}
    if isinstance(kind, type) and (dataclasses.is_dataclass(kind) or issubclass(kind, enum.Enum)
                                   or _is_typeddict(kind)):
        return kind.__name__
    raise ValueError(f"no type expression of {kind!r}")


def _is_typeddict(kind: Any) -> bool:
    try:
        import typing_extensions
        if typing_extensions.is_typeddict(kind):
            return True
    except ImportError:
        pass
    return typing.is_typeddict(kind)


def plain_expression(expr: Any, types: Dict[str, Any]) -> Any:
    """`expr` with each alias made what it names, and a union of records spelled out: as `expression` makes it of
    the Python annotation."""
    if isinstance(expr, str):
        known = types.get(expr) or {}
        if "alias" in known:
            return known["alias"]
        if "union" in known:
            return {"union": list(known["union"])}
        return expr
    return {key: ([plain_expression(e, types) for e in value] if isinstance(value, list)
                  else plain_expression(value, types)) for key, value in expr.items()}


_JSON = {"string": (str,), "integer": (int,), "number": (int, float), "boolean": (bool,), "bytes": (str,),
         "object": (dict,)}


def check(value: Any, expr: Any, path: str = "", types: Any = None) -> list:
    """What `value` -- a JSON value, as the wire carries it -- has that `expr` does not say (module doc): each as
    "<path>: <what>"; [] for none."""
    types = load()["types"] if types is None else types
    out: list = []
    _check(value, expr, path or "$", types, out)
    return out


def _check(value: Any, expr: Any, path: str, types: Any, out: list) -> None:
    if isinstance(expr, str):
        if expr == "any":
            return
        if expr == "null":
            if value is not None:
                out.append(f"{path}: {type(value).__name__}, not null")
            return
        if expr in _JSON:
            if isinstance(value, bool) and expr != "boolean" or not isinstance(value, _JSON[expr]):
                out.append(f"{path}: {type(value).__name__}, not {expr}")
            return
        known = types.get(expr)
        if known is None:
            out.append(f"{path}: no type {expr}")
        elif "alias" in known:
            _check(value, known["alias"], path, types, out)
        elif "enum" in known:
            if value not in [v["value"] for v in known["enum"]]:
                out.append(f"{path}: {value!r}, not one of {expr}")
        elif "union" in known:
            tag = value.get("tag") if isinstance(value, dict) else None
            member = next((m for m in known["union"] if types[m].get("tag") == tag), None)
            if member is None:
                out.append(f"{path}: tag {tag!r}, none of {expr}'s")
            else:
                _check(value, member, path, types, out)
        else:
            if not isinstance(value, dict):
                out.append(f"{path}: {type(value).__name__}, not {expr}")
                return
            fields = {f["name"]: f for f in known["fields"]}
            for name, f in fields.items():
                if name in value:
                    _check(value[name], f["type"], f"{path}.{name}", types, out)
                elif not f.get("optional"):
                    out.append(f"{path}: no {name} ({expr})")
            extra = set(value) - set(fields) - ({"tag"} if known.get("tag") else set())
            if extra and "extra" in known:
                for k in sorted(extra):
                    _check(value[k], known["extra"], f"{path}.{k}", types, out)
            elif extra:
                out.append(f"{path}: {sorted(extra)} not of {expr}")
        return
    if "optional" in expr:
        if value is not None:
            _check(value, expr["optional"], path, types, out)
        return
    if "either" in expr:
        tried = []
        for e in expr["either"]:
            got: list = []
            _check(value, e, path, types, got)
            if not got:
                return
            tried.append(got)
        out.extend(min(tried, key=len))
        return
    if "list" in expr or "tuple" in expr:
        if not isinstance(value, list):
            out.append(f"{path}: {type(value).__name__}, not a list")
            return
        if "list" in expr:
            for n, v in enumerate(value):
                _check(v, expr["list"], f"{path}[{n}]", types, out)
        elif len(value) != len(expr["tuple"]):
            out.append(f"{path}: {len(value)} items, not {len(expr['tuple'])}")
        else:
            for n, (v, e) in enumerate(zip(value, expr["tuple"])):
                _check(v, e, f"{path}[{n}]", types, out)
        return
    if "map" in expr:
        if not isinstance(value, dict):
            out.append(f"{path}: {type(value).__name__}, not a map")
            return
        for k, v in value.items():
            _check(v, expr["map"], f"{path}[{k!r}]", types, out)
        return
    out.append(f"{path}: not a type expression: {expr!r}")
