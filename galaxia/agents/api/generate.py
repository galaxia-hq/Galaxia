"""`python -m galaxia.agents.api.generate [--check]`: calls.py written from AgentAPI's data (data/agent_api.json, as
definition.py reads it) -- the AgentAPI Protocol, the client's calls and the tables the loopback, the socket client and
the daemon type each call by (calls.py's own doc). `--check`: exit 1, saying so, when calls.py is not what the data
makes now; tests/test_agent_api.py checks it too. Standard library only."""

import ast
import json
import os
import sys
import textwrap
from typing import Any, Dict, List, Set

from .definition import load, python

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "calls.py")
#: The agent layer's model (galaxia/agents/model/): the types the calls take and answer, and the application's side
MODEL = os.path.join(os.path.dirname(HERE), "model")
MODEL_PACKAGE = "galaxia.agents.model"
WIDTH = 120

HEAD = '''"""AgentAPI's calls, typed: GENERATED from data/agent_api.json by `python -m galaxia.agents.api.generate` -- not edited by
hand (`--check`, and tests/test_agent_api.py, fail when it is stale). What the data says, as Python takes it
(definition.py):

    PROTOCOL_VERSION   what the two sides check as they connect (wire.py's hello): a change to a call or a type moves it
    AgentAPI           the interface (a Protocol): AgentAPI's calls, those still to be served among them
    Calls              every call served -- AgentAPI's and the transitional ones (DESIGN.md) -- a method each that hands
                       its name and its arguments, by name, to `_call`: the loopback's and the socket client's
    CALLS              {name: Call}: each call served, its parameters and its answer as Python takes them: what a call's
                       arguments and answer are made their types again by (types.py's `typed`), each side of the wire
    CALLBACKS          {service: {call: Call}}: what the daemon calls of the services the application registers
                       (callbacks.py), AWAY each one's rule while no application is connected, TOLD the events the
                       application tells of a service
    DAEMON             {call: Call}: the daemon's own calls, which the application asks besides AgentAPI's
"""

from typing import Any, Dict, Iterator, List, Optional, Protocol, Sequence, Tuple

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
    """Every type the calls name, of types.py's and ports.py's."""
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


def _defined(module: str) -> Set[str]:
    """The names a module of the model defines at its top, or names there from another of the model (read, not
    imported: calls.py may be stale as this runs, and the package imports it)."""
    with open(os.path.join(MODEL, module), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    found = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            found.add(node.name)
        elif isinstance(node, ast.Assign):
            found |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        elif isinstance(node, ast.ImportFrom) and node.level == 1:          # (types.py names the domain's types)
            found |= {a.asname or a.name for a in node.names}
    return found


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
    in_types, in_application = _defined("types.py"), _defined("ports.py")
    of_types = [n for n in named if n in in_types]
    of_application = [n for n in named if n not in in_types and n in in_application]
    unknown = sorted(set(named) - set(of_types) - set(of_application))
    if unknown:
        raise SystemExit(f"generate: types the data names that neither types.py nor ports.py has: {unknown}")
    out = [HEAD.rstrip("\n"), ""]
    out += _imports(f"{MODEL_PACKAGE}.ports", of_application)
    out += _imports(f"{MODEL_PACKAGE}.types", of_types)
    out += ["", "from .definition import Call, Param"]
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


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    text = made()
    if "--check" in argv:
        try:
            with open(OUT, encoding="utf-8") as fh:
                now = fh.read()
        except FileNotFoundError:
            now = None
        if now != text:
            print(f"{OUT} is not what data/agent_api.json makes: python -m galaxia.agents.api.generate", file=sys.stderr)
            return 1
        return 0
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
