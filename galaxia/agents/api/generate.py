"""`python -m galaxia.agents.api.generate [--check]`: calls.py and types.py written from AgentAPI's data
(data/agent_api.json, as definition.py reads it) -- calls.py the AgentAPI Protocol, the client's calls and the tables
the loopback, the socket client and the daemon type each call by (calls.py's own doc); types.py every type of the wire
(the data's aliases, enums, records -- dataclasses, and the dict records, TypedDicts -- and unions: what the view and
api/local map the agent layer's domain to and from) -- and every type as TypeScript (TS_OUTS: Chat's backend's copy,
agent_api.gen.ts). `--check`: exit 1, saying so, when any is not what the data makes now;
tests/test_agent_api.py checks it too. Standard library only."""

import json
import keyword
import os
import re
import sys
import textwrap
from typing import Any, Dict, List, Set

from .definition import load, python

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "calls.py")
TYPES_OUT = os.path.join(HERE, "types.py")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
#: The TypeScript of the wire's types, for what reads AgentAPI's answers in TypeScript: Chat's backend (its pages of an
#: agent's events and its now, through the system tier), a copy in its own package
TS_OUTS = [os.path.join(ROOT, "apps", "chat", "backend", "src", "view", "agent_api.gen.ts")]
WIDTH = 120

HEAD = '''"""AgentAPI's calls, typed: GENERATED from data/agent_api.json by `python -m galaxia.agents.api.generate` -- not edited by
hand (`--check`, and tests/test_agent_api.py, fail when it is stale). What the data says, as Python takes it
(definition.py):

    PROTOCOL_VERSION   what the two sides check as they connect (wire.py's hello): a change to a call or a type moves it
    AgentAPI           the interface (a Protocol): AgentAPI's calls, those still to be served among them
    Calls              every call served -- AgentAPI's and the transitional ones (DESIGN.md) -- a method each that hands
                       its name and its arguments, by name, to `_call`: the loopback's and the socket client's
    CALLS              {name: Call}: each call served, its parameters and its answer as Python takes them: what a call's
                       arguments and answer are made their types again by (model/plain.py's `typed`), each side of the wire
    CALLBACKS          {service: {call: Call}}: what the daemon calls of the services the application registers
                       (callbacks.py), AWAY each one's rule while no application is connected, TOLD the events the
                       application tells of a service
    DAEMON             {call: Call}: the daemon's own calls, which the application asks besides AgentAPI's
"""

from typing import Any, Dict, Iterator, List, Optional, Protocol, Sequence, Tuple, Union

'''


def _doc(text: str, indent: int) -> List[str]:
    """A docstring's lines, wrapped at WIDTH."""
    pad = " " * indent
    text = (text or "").replace("\\", "\\\\").replace('"""', '\\"\\"\\"').strip() or "(no words yet)"
    if text.endswith('"'):                              # (its closing quotes would run into it)
        text = text[:-1] + '\\"'
    lines = textwrap.wrap(text, WIDTH - indent, initial_indent='"""', break_long_words=False, break_on_hyphens=False)
    if len(lines[-1]) + 3 <= WIDTH - indent:
        lines[-1] += '"""'
    else:
        lines.append('"""')
    return [pad + line for line in lines]


def _q(text: str) -> str:
    """A string's Python literal, in double quotes (the repository's)."""
    return json.dumps(text, ensure_ascii=False)


def _default(value: Any) -> str:
    if isinstance(value, list):
        return "(" + "".join(_default(v) + ", " for v in value).rstrip(" ") + ")" if value else "()"
    if isinstance(value, str):
        return _q(value)
    return repr(value)


def _wrapped(head: str, items: List[str], tail: str, indent: int) -> List[str]:
    """`head` + the items joined by ", " + `tail`, wrapped at WIDTH between items, each line after the first under
    the first item."""
    lines, line = [], head
    for n, item in enumerate(items):
        piece = item + (", " if n < len(items) - 1 else "")
        if len(line) + len(piece.rstrip()) > WIDTH and line != head:
            lines.append(line.rstrip())
            line = " " * indent + piece
        else:
            line += piece
    if len(line) + len(tail) > WIDTH:
        lines.append(line.rstrip())
        line = " " * indent
    lines.append(line + tail)
    return lines


def _annotation(param: Dict[str, Any]) -> str:
    return python(param["type"], "param")


def _answer(call: Dict[str, Any]) -> str:
    made = python(call.get("returns", "null"), "answer")
    return f"Iterator[{made}]" if call.get("feed") else made


def _signature(name: str, call: Dict[str, Any]) -> str:
    parts, starred = ["self"], False
    for p in call.get("params", []):
        if p.get("keyword") and not starred:
            parts.append("*")
            starred = True
        made = f"{p['name']}: {_annotation(p)}"
        if "default" in p:
            made += f" = {_default(p['default'])}"
        parts.append(made)
    head = f"    def {name}("
    return "\n".join(_wrapped(head, parts, f") -> {_answer(call)}:", len(head)))


def _call_entry(name: str, call: Dict[str, Any], indent: int) -> List[str]:
    """`"name": Call(...)`, its parameters each on a line of its own."""
    pad = " " * indent
    params = []
    for p in call.get("params", []):
        args = [_q(p["name"]), python(p["type"], "param")]
        if "default" in p:
            args.append(_default(p["default"]))
        if p.get("keyword"):
            args.append("keyword=True")
        params.append(f"Param({', '.join(args)})")
    returns = python(call.get("returns", "null"), "answer")
    rest = f", {returns}" + (", feed=True" if call.get("feed") else "")
    if not params:
        return [f"{pad}{_q(name)}: Call({_q(name)}, (){rest}),"]
    out = [f"{pad}{_q(name)}: Call({_q(name)}, ("]
    out += [f"{pad}    {p}," for p in params]
    out.append(f"{pad}){rest}),")
    return out


def _named(data: Dict[str, Any]) -> List[str]:
    """Every type the calls name (types.py's)."""
    found = set()

    def walk(expr):
        if isinstance(expr, str):
            if expr in data["types"]:
                found.add(expr)
        elif isinstance(expr, dict):
            for value in expr.values():
                for e in (value if isinstance(value, list) else [value]):
                    walk(e)
    for group in (data["calls"], *(s["calls"] for s in data["services"].values()),
                  *(s.get("events", {}) for s in data["services"].values()), data["daemon"]["calls"]):
        for call in group.values():
            for p in call.get("params", []):
                walk(p["type"])
            walk(call.get("returns", "null"))
    return sorted(found)


def _imports(module: str, names: List[str]) -> List[str]:
    if not names:
        return []
    one = f"from {module} import {', '.join(names)}"
    if len(one) <= WIDTH:
        return [one]
    head = f"from {module} import ("
    return textwrap.wrap(f"{head}{', '.join(names)})", WIDTH, subsequent_indent=" " * len(head))


def made() -> str:
    data = load()
    served = {n: c for n, c in data["calls"].items() if c.get("served", True)}
    api = {n: c for n, c in data["calls"].items() if not c.get("transitional")}
    named = _named(data)
    out = [HEAD.rstrip("\n"), ""]
    out += ["from .definition import Call, Param"]
    out += _imports(".types", named)
    out += ["", f"PROTOCOL_VERSION = {data['protocol']!r}", "", ""]

    out.append("class AgentAPI(Protocol):")
    out += _doc("The one interface the application layer uses to reach agents (DESIGN.md, \"AgentAPI\"): every "
                "command answers the Version its effect appears at in `changes` (start, send, rename and set_model in "
                "a type of their own, with it); errors are errors.py's. A call marked as not served yet is the design's, "
                "still to come (DESIGN.md's plan).", 4)
    current = None
    for name, call in api.items():
        if call.get("group") != current:
            current = call.get("group")
            out += ([""] if out[-1] else []) + [f"    # -- {data['groups'][current]}", ""]
        out.append(_signature(name, call))
        doc = call.get("doc", "") + ("" if call.get("served", True) else " (Not served yet.)")
        out += _doc(doc, 8)
        out.append("")
    out += ["", "class Calls:"]
    out += _doc("Every call served, a method each: its name and its arguments, by name, handed to `_call`, which "
                "answers it (the loopback's, the socket client's).", 4)
    out += ["", "    def _call(self, name: str, args: Dict[str, Any]) -> Any:",
            "        raise NotImplementedError", ""]
    for name, call in served.items():
        out.append(_signature(name, call))
        out += _doc(call.get("doc", ""), 8)
        head = f"        return self._call({_q(name)}, {{"
        out += _wrapped(head, [f"{_q(p['name'])}: {p['name']}" for p in call.get("params", [])], "})", len(head))
        out.append("")
    out += ["", "CALLS: Dict[str, Call] = {"]
    for name, call in served.items():
        out += _call_entry(name, call, 4)
    out += ["}", "", "CALLBACKS: Dict[str, Dict[str, Call]] = {"]
    for service, spec in data["services"].items():
        out.append(f"    {_q(service)}: {{")
        for name, call in spec["calls"].items():
            out += _call_entry(name, call, 8)
        out.append("    },")
    out += ["}", "", "AWAY: Dict[str, Dict[str, str]] = {"]
    for service, spec in data["services"].items():
        head = f"    {_q(service)}: {{"
        out += _wrapped(head, [f"{_q(n)}: {_q(c['away'])}" for n, c in spec["calls"].items()], "},", len(head))
    out += ["}", "", "TOLD: Dict[str, Dict[str, Call]] = {"]
    for service, spec in data["services"].items():
        events = spec.get("events", {})
        if not events:
            out.append(f"    {_q(service)}: {{}},")
            continue
        out.append(f"    {_q(service)}: {{")
        for name, call in events.items():
            out += _call_entry(name, call, 8)
        out.append("    },")
    out += ["}", "", "DAEMON: Dict[str, Call] = {"]
    for name, call in data["daemon"]["calls"].items():
        out += _call_entry(name, call, 4)
    out += ["}", ""]
    return "\n".join(out)


# ------------------------------------------------------------------------------------------------- types.py

TYPES_HEAD = '''"""AgentAPI's wire types -- every type of the data: GENERATED from data/agent_api.json by `python -m
galaxia.agents.api.generate`, not edited by hand (`--check`, and tests/test_agent_api.py, fail when it is stale). What
crosses AgentAPI, its values as JSON takes them (model/plain.py's `plain` and `typed`); the agent layer's own types --
its domain, galaxia/agents/model/ -- are mapped to and from these by the view and api/local alone (DESIGN.md, "Step
20c": tests/test_layers.py).

    aliases       a name for another type (AgentId, Version; Json, a JSON value of any kind)
    enums         a str Enum each, its values the data's
    records       a dataclass each (Base: `to_dict`, `from_dict`), its fields in the data's order, a default where the
                  data gives one -- frozen where the data says, its lists then tuples; one that is a member of a union
                  names itself by its TAG
    dict records  a TypedDict each: a dict at run time, as the call answers it, its keys the record's fields in the
                  order the answer gives them, those that may be left out NotRequired (never None, unless their type is
                  Optional); a field named by a word Python keeps (`from`, `async`, `in`) makes its record by
                  TypedDict's call. typing_extensions' TypedDict where it is installed (Pydantic's, which describes
                  them for the platform's schema on Python 3.11), else the standard library's
    unions        one of several records, told apart by its tag
"""

import enum
from dataclasses import dataclass, field
from typing import Any, ClassVar, Dict, List, Optional, Tuple, Union

try:
    from typing_extensions import NotRequired, TypedDict
except ImportError:                                  # (the agent layer alone: the standard library's)
    from typing import NotRequired, TypedDict

from galaxia.agents.model.plain import Base   # (its one name: a process of an older tree loading this finds it)
'''


def _dict_records(data: Dict[str, Any]) -> Dict[str, Any]:
    return {n: t for n, t in data["types"].items() if t.get("dict")}


def _records(data: Dict[str, Any]) -> Dict[str, Any]:
    """Every record of the data: the dict records and the rest (dataclasses)."""
    return {n: t for n, t in data["types"].items() if "fields" in t}


def _aliases(data: Dict[str, Any]) -> Dict[str, Any]:
    return {n: t for n, t in data["types"].items() if "alias" in t}


def _refers(expr: Any) -> Set[str]:
    if isinstance(expr, str):
        return {expr}
    out: Set[str] = set()
    for value in expr.values():
        for e in (value if isinstance(value, list) else [value]):
            out |= _refers(e)
    return out


def _ordered(records: Dict[str, Any]) -> List[str]:
    """The records, each after those its fields name (in the data's order otherwise)."""
    done: List[str] = []

    def visit(name: str, seen: Set[str]) -> None:
        if name in done or name in seen:
            return
        seen = seen | {name}
        for f in records[name]["fields"]:
            for r in sorted(_refers(f["type"])):
                if r in records:
                    visit(r, seen)
        done.append(name)
    for name in records:
        visit(name, set())
    return done


def _comment(text: str) -> List[str]:
    return [f"#: {line}" for line in textwrap.wrap(text, WIDTH - 3, break_long_words=False, break_on_hyphens=False)]


def _frozen_type(expr: Any) -> str:
    """A field's annotation in a frozen record: its lists tuples (a value of it is not changed once made)."""
    if isinstance(expr, dict) and "list" in expr:
        return f"Tuple[{_frozen_type(expr['list'])}, ...]"
    if isinstance(expr, dict) and "optional" in expr:
        return f"Optional[{_frozen_type(expr['optional'])}]"
    if isinstance(expr, dict) and "map" in expr:
        return f"Dict[str, {_frozen_type(expr['map'])}]"
    return python(expr, "answer")


def _member(value: str) -> str:
    return value.upper().replace("-", "_")


def _field_default(f: Dict[str, Any], types: Dict[str, Any], frozen: bool) -> str:
    """A dataclass field's default, as Python writes it (" = ..."), from the data's JSON default; "" for none."""
    if "default" not in f:
        return ""
    value, kind = f["default"], f["type"]
    if isinstance(value, list):
        if value:
            raise SystemExit(f"generate: a list's default must be empty ({f['name']})")
        return " = ()" if frozen else " = field(default_factory=list)"
    if isinstance(value, dict):
        record = types.get(kind) if isinstance(kind, str) else None
        if record is not None and "fields" in record and not record.get("dict"):
            own = {d["name"]: d.get("default", "(none)") for d in record["fields"]}
            if own != value:
                raise SystemExit(f"generate: {f['name']}'s default is not {kind}'s own")
            return f" = field(default_factory={kind})"
        if value:
            raise SystemExit(f"generate: a map's default must be empty ({f['name']})")
        return " = field(default_factory=dict)"
    if isinstance(value, str) and isinstance(kind, str) and "enum" in types.get(kind, {}):
        return f" = {kind}.{_member(value)}"
    return f" = {_q(value) if isinstance(value, str) else repr(value)}"      # (a number as JSON wrote it: 0.0 a float)


def _enum(name: str, kind: Dict[str, Any]) -> List[str]:
    out = [f"class {name}(str, enum.Enum):"]
    out += _doc(kind["doc"], 4)
    for v in kind["enum"]:
        out.append(f"    {_member(v['value'])} = {_q(v['value'])}")
        if v.get("doc"):
            out += _doc(v["doc"], 4)
    return out


def _dataclass(name: str, kind: Dict[str, Any], types: Dict[str, Any]) -> List[str]:
    frozen = bool(kind.get("frozen"))
    out = ["@dataclass(frozen=True)" if frozen else "@dataclass", f"class {name}(Base):"]
    out += _doc(kind["doc"], 4)
    if kind.get("tag"):
        out.append(f"    TAG: ClassVar[str] = {_q(kind['tag'])}")
    for f in kind["fields"]:
        annotation = _frozen_type(f["type"]) if frozen else python(f["type"], "answer")
        out.append(f"    {f['name']}: {annotation}{_field_default(f, types, frozen)}")
        if f.get("doc"):
            out += _doc(f["doc"], 4)
    return out


def _typeddict(name: str, kind: Dict[str, Any]) -> List[str]:
    fields = kind["fields"]

    def annotation(f):
        made = re.sub(r"\bfloat\b", "Number", python(f["type"], "answer"))   # (a number as it came: whole or not)
        return f"NotRequired[{made}]" if f.get("optional") else made
    if any(keyword.iskeyword(f["name"]) for f in fields):
        head = f"{name} = TypedDict({_q(name)}, {{"
        items = [f"{_q(f['name'])}: {annotation(f)}" for f in fields]
        out = _wrapped(head, items, "})", len(head))
        out += [f"{name}.__doc__ = ("] + [f"    {_q(line)}" for line in
                                           textwrap.wrap(kind["doc"] + _field_docs(fields), WIDTH - 6,
                                                         break_long_words=False, break_on_hyphens=False,
                                                         drop_whitespace=False)] + [")"]
        return out
    out = [f"class {name}(TypedDict):"]
    out += _doc(kind["doc"] + (f" (And any other key, a {kind['extra']}: {kind.get('extra_doc', 'its older form')}.)"
                               if "extra" in kind else ""), 4)
    for f in fields:
        out.append(f"    {f['name']}: {annotation(f)}")
        if f.get("doc"):
            out += _doc(f["doc"], 4)
    return out


def types_made() -> str:
    data = load()
    types = data["types"]
    records = _records(data)
    dicts = _dict_records(data)
    out = [TYPES_HEAD.rstrip("\n"), ""]
    out += ["", "#: A JSON number as the answer gave it, whole or not (json.dumps writes each as it is: 0 is not 0.0)",
            "Number = Union[int, float]"]
    for name, kind in _aliases(data).items():
        out += ["", ""] + _comment(kind["doc"])
        out.append(f"{name} = {python(kind['alias'], 'answer')}")
    for name, kind in types.items():
        if "enum" in kind:
            out += ["", ""] + _enum(name, kind)
    order = _ordered(records)
    for name in order:
        out += ["", ""] + (_typeddict(name, records[name]) if name in dicts else _dataclass(name, records[name], types))
    for name, kind in types.items():
        if "union" in kind:
            out += ["", ""] + _comment(kind["doc"])
            out.append(f"{name} = Union[{', '.join(kind['union'])}]")
    in_order = [n for n in order if n in dicts]
    classes = [n for n in in_order if not any(keyword.iskeyword(f["name"]) for f in records[n]["fields"])]
    functional = [n for n in in_order if n not in classes]
    out += ["", "", "#: Where a schema is made of the dict records (Pydantic's: the platform's, which describes its routes'",
            "#: answers with them), each field described by the docstring under it, and a key a record does not name kept",
            "#: (what is added to an answer on its way: the platform's own)",
            "PYDANTIC = {\"use_attribute_docstrings\": True, \"extra\": \"allow\"}"]
    out += _wrapped("for _record in (", classes, "):", len("for _record in ("))
    out += ["    _record.__pydantic_config__ = PYDANTIC  # type: ignore[attr-defined]"]
    out += _wrapped("for _record in (", functional, "):", len("for _record in ("))
    out += ["    _record.__pydantic_config__ = {\"extra\": \"allow\"}  # type: ignore[attr-defined]", ""]
    return "\n".join(out)


def _field_docs(fields: List[Dict[str, Any]]) -> str:
    said = [f"`{f['name']}`: {f['doc']}" for f in fields if f.get("doc")]
    return (" Its fields: " + "; ".join(said) + ".") if said else ""


# ------------------------------------------------------------------------------------------------- TypeScript

TS_HEAD = """// AgentAPI's types, as its answers carry them in JSON: GENERATED from galaxia/agents/api/data/agent_api.json by
// `python -m galaxia.agents.api.generate` -- not edited by hand (`--check`, and tests/test_agent_api.py, fail when it is
// stale). Each record an interface of its fields: one that may be left out optional (`?`), one that may be null
// `| null`; an enum its values; a union of records its members, each naming itself by its `tag`.
"""

TS_PRIMITIVES = {"string": "string", "integer": "number", "number": "number", "boolean": "boolean", "null": "null",
                 "any": "unknown", "bytes": "string", "object": "Record<string, unknown>"}


def _ts(expr: Any) -> str:
    if isinstance(expr, str):
        return TS_PRIMITIVES.get(expr, expr)
    if "optional" in expr:
        return f"{_ts(expr['optional'])} | null"
    if "list" in expr:
        inner = _ts(expr["list"])
        return f"({inner})[]" if "|" in inner else f"{inner}[]"
    if "tuple" in expr:
        return "[" + ", ".join(_ts(e) for e in expr["tuple"]) + "]"
    if "map" in expr:
        return f"Record<string, {_ts(expr['map'])}>"
    if "either" in expr:
        return " | ".join(_ts(e) for e in expr["either"])
    raise ValueError(f"not a type expression: {expr!r}")


def _ts_doc(text: str, indent: str) -> List[str]:
    lines = textwrap.wrap((text or "").replace("*/", "* /"), WIDTH - len(indent) - 3, break_long_words=False,
                          break_on_hyphens=False)
    if not lines:
        return []
    if len(lines) == 1 and len(lines[0]) + len(indent) + 7 <= WIDTH:
        return [f"{indent}/** {lines[0]} */"]
    return [f"{indent}/** {lines[0]}"] + [f"{indent} * {line}" for line in lines[1:]] + [f"{indent} */"]


def ts_made() -> str:
    data = load()
    out = [TS_HEAD.rstrip("\n")]
    for name, kind in data["types"].items():
        out.append("")
        out += _ts_doc(kind.get("doc", ""), "")
        if "alias" in kind:
            out.append(f"export type {name} = {_ts(kind['alias'])};")
        elif "enum" in kind:
            out.append(f"export type {name} = {' | '.join(json.dumps(v['value']) for v in kind['enum'])};")
        elif "union" in kind:
            out.append(f"export type {name} = {' | '.join(kind['union'])};")
        else:
            out.append(f"export interface {name} {{")
            if kind.get("tag"):
                out.append(f"  tag: {json.dumps(kind['tag'])};")
            for f in kind["fields"]:
                out += _ts_doc(f.get("doc", ""), "  ")
                key = f["name"] if f["name"].isidentifier() else json.dumps(f["name"])
                out.append(f"  {key}{'?' if f.get('optional') else ''}: {_ts(f['type'])};")
            if "extra" in kind:
                out.append("  [key: string]: unknown;")
            out.append("}")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    ts = ts_made()
    texts = {OUT: made(), TYPES_OUT: types_made(), **{path: ts for path in TS_OUTS}}
    if "--check" in argv:
        stale = False
        for path, text in texts.items():
            try:
                with open(path, encoding="utf-8") as fh:
                    now = fh.read()
            except FileNotFoundError:
                now = None
            if now != text:
                print(f"{path} is not what data/agent_api.json makes: python -m galaxia.agents.api.generate",
                      file=sys.stderr)
                stale = True
        return 1 if stale else 0
    for path, text in texts.items():
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
