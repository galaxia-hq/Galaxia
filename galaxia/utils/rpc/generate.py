"""`python -m galaxia.utils.rpc.generate <interface.json> ... [--check]`: an interface's clients written from its data
(interface.py's format), where its "generated" says, beside its file -- `python`: its types (TypedDicts, Literals,
aliases), its errors' classes, its handlers' Protocol (what a server of it implements), a Client (client.py's, its
calls typed) and an AsyncClient (aio.py's); `typescript`: its types, each op's arguments' type and a client class over
client.ts's RpcClient, imported by its path. `--check`: exit 1, saying which, where a file is not what the data makes
now -- a test runs it for every interface of the tree. Standard library only.

    python_made(interface) / typescript_made(interface, out)   the texts
    outputs(interface) -> {path: text}                         what it writes
"""

import json
import keyword
import os
import re
import sys
import textwrap
from typing import Any, Dict, List, Mapping, Sequence, cast

from .interface import REQUIRED, Interface, Op, Param

HERE = os.path.dirname(os.path.abspath(__file__))
CLIENT_TS = os.path.join(HERE, "client.ts")
WIDTH = 120
PY = {"string": "str", "integer": "int", "number": "float", "boolean": "bool", "null": "None", "any": "Any",
      "bytes": "str", "object": "Dict[str, Any]"}
TYPING = ("Any", "Dict", "Iterator", "List", "Literal", "Mapping", "NotRequired", "Optional", "Protocol", "Sequence",
          "Tuple", "Type", "TypedDict", "Union", "cast")
TYPING_LINE = "<typing>"
TS = {"string": "string", "integer": "number", "number": "number", "boolean": "boolean", "null": "null",
      "any": "unknown", "bytes": "string", "object": "Record<string, unknown>"}


def _q(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def _rel(interface: Interface) -> str:
    """The interface's file, as the generated files name it: from the tree's root where it is in it."""
    path = interface.path or "<data>"
    root = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
    rel = os.path.relpath(path, root)
    return path if rel.startswith("..") else rel


def camel(name: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in re.split(r"[^A-Za-z0-9]+", name) if part)


# -------------------------------------------------------------------------------------------- Python


def py(expr: Any, where: str = "answer") -> str:
    """A type expression as a Python annotation (a parameter's lists Sequences, its maps Mappings)."""
    if isinstance(expr, str):
        return PY.get(expr, expr)
    expr = cast(Dict[str, Any], expr)
    if "optional" in expr:
        return f"Optional[{py(expr['optional'], where)}]"
    if "list" in expr:
        return f"{'Sequence' if where == 'param' else 'List'}[{py(expr['list'], where)}]"
    if "tuple" in expr:
        return f"Tuple[{', '.join(py(e, where) for e in expr['tuple'])}]"
    if "map" in expr:
        return f"{'Mapping' if where == 'param' else 'Dict'}[str, {py(expr['map'], where)}]"
    if "either" in expr:
        return f"Union[{', '.join(py(e, where) for e in expr['either'])}]"
    raise ValueError(f"not a type expression: {expr!r}")


def _doc(text: str, indent: int) -> List[str]:
    pad = " " * indent
    text = (text or "").replace("\\", "\\\\").replace('"""', '\\"\\"\\"').strip() or "(no words yet)"
    if text.endswith('"'):
        text = text[:-1] + '\\"'
    lines = textwrap.wrap(text, WIDTH - indent, initial_indent='"""', break_long_words=False, break_on_hyphens=False)
    if len(lines[-1]) + 3 <= WIDTH - indent:
        lines[-1] += '"""'
    else:
        lines.append('"""')
    return [pad + line for line in lines]


def _comment(text: str, indent: int = 0) -> List[str]:
    pad = " " * indent
    return [f"{pad}#: {line}" for line in textwrap.wrap(text, WIDTH - indent - 3, break_long_words=False,
                                                         break_on_hyphens=False)]


def _wrapped(head: str, items: Sequence[str], tail: str, indent: int) -> List[str]:
    lines: List[str] = []
    line = head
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


def _default(value: Any) -> str:
    if isinstance(value, list):
        items = cast(List[Any], value)
        return "(" + "".join(_default(v) + ", " for v in items).rstrip(" ") + ")" if items else "()"
    if isinstance(value, str):
        return _q(value)
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_q(k)}: {_default(v)}" for k, v in cast(Dict[str, Any], value).items()) + "}"
    return repr(value)


def _records_in_order(types: Mapping[str, Any]) -> List[str]:
    from .interface import names
    records = [n for n, t in types.items() if "fields" in t]
    done: List[str] = []

    def visit(name: str, seen: Sequence[str]) -> None:
        if name in done or name in seen:
            return
        for f in types[name]["fields"]:
            for r in sorted(names(f["type"])):
                if r in records:
                    visit(r, [*seen, name])
        done.append(name)
    for name in records:
        visit(name, [])
    return done


def _py_record(name: str, kind: Mapping[str, Any]) -> List[str]:
    fields = list(kind["fields"]) + ([{"name": "tag", "type": "string"}] if kind.get("tag") else [])

    def annotation(f: Mapping[str, Any]) -> str:
        made = py(f["type"])
        if f["name"] == "tag" and kind.get("tag"):
            made = f"Literal[{_q(kind['tag'])}]"
        return f"NotRequired[{made}]" if f.get("optional") else made
    if any(not f["name"].isidentifier() or keyword.iskeyword(f["name"]) for f in fields):
        head = f"{name} = TypedDict({_q(name)}, {{"
        out = _wrapped(head, [f"{_q(f['name'])}: {annotation(f)}" for f in fields], "})", len(head))
        return _comment(str(kind.get("doc") or "")) + out
    out = [f"class {name}(TypedDict):"]
    out += _doc(str(kind.get("doc") or ""), 4)
    for f in fields:
        out.append(f"    {f['name']}: {annotation(f)}")
        if f.get("doc"):
            out += _doc(f["doc"], 4)
    return out


def _signature(op: Op, prefix: str, answer: str, extra: Sequence[str]) -> List[str]:
    parts = ["self"]
    for p in op.params:
        made = f"{p.name}: {py(p.type, 'param')}"
        if p.default is not REQUIRED:
            made += f" = {_default(p.default)}"
        parts.append(made)
    parts += ["*", *extra]
    head = f"    {prefix}def {op.name}("
    return _wrapped(head, parts, f") -> {answer}:", len(head))


def _header_args(op: Op) -> List[str]:
    out: List[str] = []
    for header in ("key", "lane"):
        name = getattr(op, header)
        if name:
            out.append(f"{header}={name}")
    return out


def _args_dict(params: Sequence[Param]) -> str:
    return "{" + ", ".join(f"{_q(p.name)}: {p.name}" for p in params) + "}"


def _call_lines(op: Op, aware: str) -> List[str]:
    """The body of a client's method: `aware` "" for the threads' client, "await " for asyncio's."""
    args = _args_dict(op.params)
    headers = _header_args(op)
    if op.tell:
        head = f"        {aware}self.rpc.tell({_q(op.name)}, "
        return _wrapped(head, [args, *headers], ")", len(head))
    kind = "feed" if op.feed else "call"
    answer = _answer_type(op)
    if op.feed:
        head, tail = f"        return {aware}self.rpc.feed({_q(op.name)}, ", ")"
    elif answer == "None":
        head, tail = f"        {aware}self.rpc.call({_q(op.name)}, ", ")"
    elif answer == "Any":
        head, tail = f"        return {aware}self.rpc.call({_q(op.name)}, ", ")"
    else:
        head, tail = f"        return cast({answer}, {aware}self.rpc.{kind}({_q(op.name)}, ", "))"
    return _wrapped(head, [args, *headers, "timeout=timeout"], tail, len(head))


def _answer_type(op: Op) -> str:
    return py(op.returns)


def python_made(interface: Interface) -> str:
    types = interface.types
    own_errors = {k: v for k, v in interface.errors.items()}
    out = [f'"""{interface.name} {interface.version}\'s clients and types: GENERATED from {_rel(interface)} by `python -m',
           'galaxia.utils.rpc.generate` -- not edited by hand (`--check`, and its test, fail when it is stale).',
           "",
           "    Handlers         what a server of it implements (a Protocol): each op a method, its arguments by name",
           "    Client           its ops over client.py's Client (`connect(path, **options)`); AsyncClient over aio.py's",
           "                     (`aconnect(path, **options)`, connected on its first call)",
           "    ERRORS           its own errors' classes, by kind (rpc's own are rpc's)",
           '"""', "",
           TYPING_LINE, "",
           "from galaxia.utils import rpc",
           "from galaxia.utils.rpc import aio", "",
           f"INTERFACE = {_q(interface.name)}",
           f"VERSION = {_q(interface.version)}"]
    for name, kind in types.items():
        if "alias" in kind:
            out += ["", ""] + _comment(str(kind.get("doc") or name)) + [f"{name} = {py(kind['alias'])}"]
        elif "enum" in kind:
            values = ", ".join(_q(v["value"]) for v in kind["enum"])
            out += ["", ""] + _comment(str(kind.get("doc") or name)) + \
                _wrapped(f"{name} = Literal[", values.split(", "), "]", len(f"{name} = Literal["))
    for name in _records_in_order(types):
        out += ["", ""] + _py_record(name, types[name])
    for name, kind in types.items():
        if "union" in kind:
            out += ["", ""] + _comment(str(kind.get("doc") or name)) + [f"{name} = Union[{', '.join(kind['union'])}]"]
    from .errors import KINDS
    mine = {k: v for k, v in own_errors.items() if k not in KINDS}
    for kind, spec in mine.items():
        out += ["", "", f"class {camel(kind)}(rpc.Error):"]
        said: Dict[str, Any] = cast(Dict[str, Any], spec) if isinstance(spec, dict) else {}
        out += _doc(str(said.get("doc") or kind), 4)
        out.append(f"    kind = {_q(kind)}")
    out += ["", "", "ERRORS: Dict[str, Type[rpc.Error]] = {" + ", ".join(f"{_q(k)}: {camel(k)}" for k in mine) + "}"]
    out += ["", "", "class Handlers(Protocol):"]
    out += _doc(f"What a server of {interface.name} implements: each op, its arguments by name.", 4)
    for op in interface.ops.values():
        answer = f"Iterator[{py(op.returns)}]" if op.feed else ("None" if op.tell else py(op.returns))
        parts = ["self"] + [f"{p.name}: {py(p.type, 'param')}" + (f" = {_default(p.default)}" if p.default
                                                                   is not REQUIRED else "") for p in op.params]
        head = f"    def {op.name}("
        out += [""] + _wrapped(head, parts, f") -> {answer}:", len(head))
        out += _doc(op.doc, 8)
        out.append("        ...")
    for aware, cls, rpc_cls, feed_cls in (("", "Client", "rpc.Client", "rpc.Feed[{}]"),
                                          ("await ", "AsyncClient", "aio.AsyncClient", "aio.AsyncFeed")):
        out += ["", "", f"class {cls}:"]
        out += _doc(f"{interface.name}'s ops, typed, over {rpc_cls}" + (" (connected on its first call)" if aware
                                                                         else "") + ".", 4)
        out += ["", f"    def __init__(self, link: {rpc_cls}) -> None:", "        self.rpc = link"]
        for op in interface.ops.values():
            if op.feed:
                answer = feed_cls.format(py(op.returns))
            else:
                answer = "None" if op.tell else py(op.returns)
            extra = [] if op.tell else ["timeout: Optional[float] = None"]
            out += [""] + _signature(op, "async " if aware else "", answer, extra)
            if not extra:
                out[-1] = out[-1].replace(", *)", ")").replace("(self, *)", "(self)")
            out += _doc(op.doc, 8)
            out += _call_lines(op, aware)
    out += ["", "", "def connect(path: str, **options: Any) -> Client:",
            f'    """A Client of the {interface.name} server at `path`, connected (client.py\'s options)."""',
            "    return Client(rpc.connect(path, interface=INTERFACE, version=VERSION, errors=ERRORS, **options))",
            "", "", "def aconnect(path: str, **options: Any) -> AsyncClient:",
            f'    """An AsyncClient of the {interface.name} server at `path`, connected on its first call (aio.py\'s '
            'options)."""',
            "    return AsyncClient(aio.AsyncClient(path, interface=INTERFACE, version=VERSION, errors=ERRORS, "
            "**options))", ""]
    text = "\n".join(out)
    used = [n for n in TYPING if re.search(rf"\b{n}\b", text.replace(TYPING_LINE, ""))]
    line = f"from typing import {', '.join(used)}"
    if len(line) > WIDTH:
        line = "\n".join(_wrapped("from typing import (", used, ")", len("from typing import (")))
    return text.replace(TYPING_LINE, line)


# -------------------------------------------------------------------------------------------- TypeScript


def ts(expr: Any) -> str:
    if isinstance(expr, str):
        return TS.get(expr, expr)
    expr = cast(Dict[str, Any], expr)
    if "optional" in expr:
        return f"{ts(expr['optional'])} | null"
    if "list" in expr:
        inner = ts(expr["list"])
        return f"({inner})[]" if "|" in inner else f"{inner}[]"
    if "tuple" in expr:
        return "[" + ", ".join(ts(e) for e in expr["tuple"]) + "]"
    if "map" in expr:
        return f"Record<string, {ts(expr['map'])}>"
    if "either" in expr:
        return " | ".join(ts(e) for e in expr["either"])
    raise ValueError(f"not a type expression: {expr!r}")


def _ts_doc(text: str, indent: str) -> List[str]:
    lines = textwrap.wrap((text or "").replace("*/", "* /"), WIDTH - len(indent) - 3, break_long_words=False,
                          break_on_hyphens=False)
    if not lines:
        return []
    if len(lines) == 1 and len(lines[0]) + len(indent) + 7 <= WIDTH:
        return [f"{indent}/** {lines[0]} */"]
    return [f"{indent}/** {lines[0]}"] + [f"{indent} * {line}" for line in lines[1:]] + [f"{indent} */"]


def _key(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", name) else _q(name)


def typescript_made(interface: Interface, out_path: str) -> str:
    rel = os.path.relpath(CLIENT_TS, os.path.dirname(os.path.abspath(out_path)))
    rel = rel if rel.startswith(".") else "./" + rel
    cls = f"{camel(interface.name)}Client"
    out = [f"// {interface.name} {interface.version}'s client and types: GENERATED from {_rel(interface)} by",
           "// `python -m galaxia.utils.rpc.generate` -- not edited by hand (`--check`, and its test, fail when it is",
           "// stale). Plain TypeScript over client.ts's RpcClient (Node and Bun, no dependencies).",
           "",
           f'import {{ type CallOptions, type ClientOptions, RpcClient, type RpcFeed }} from "{rel}";',
           "",
           f"export const INTERFACE = {_q(interface.name)};",
           f"export const VERSION = {_q(interface.version)};"]
    for name, kind in interface.types.items():
        out.append("")
        out += _ts_doc(str(kind.get("doc") or ""), "")
        if "alias" in kind:
            out.append(f"export type {name} = {ts(kind['alias'])};")
        elif "enum" in kind:
            out.append(f"export type {name} = {' | '.join(_q(v['value']) for v in kind['enum'])};")
        elif "union" in kind:
            out.append(f"export type {name} = {' | '.join(kind['union'])};")
        else:
            out.append(f"export interface {name} {{")
            if kind.get("tag"):
                out.append(f"\ttag: {_q(kind['tag'])};")
            for f in kind["fields"]:
                out += _ts_doc(str(f.get("doc") or ""), "\t")
                out.append(f"\t{_key(f['name'])}{'?' if f.get('optional') else ''}: {ts(f['type'])};")
            if "extra" in kind:
                out.append(f"\t[key: string]: {ts(kind['extra'])};")
            out.append("}")
    for op in interface.ops.values():
        out += ["", f"/** {op.name}'s arguments. */", f"export interface {camel(op.name)}Args {{"]
        for p in op.params:
            out += _ts_doc(p.doc, "\t")
            out.append(f"\t{_key(p.name)}{'' if p.default is REQUIRED else '?'}: {ts(p.type)};")
        out.append("}")
    out.append("")
    out += _ts_doc(f"{interface.name}'s ops, typed, over client.ts's RpcClient: `{cls}.connect(path)`, connected on "
                   "its first call. A call resolves with its answer, or rejects with an RpcError of the kind it is "
                   "answered with.", "")
    out += [f"export class {cls} {{", "\treadonly rpc: RpcClient;", "",
            "\tconstructor(rpc: RpcClient) {", "\t\tthis.rpc = rpc;", "\t}", "",
            f"\tstatic connect(path: string, options: ClientOptions = {{}}): {cls} {{",
            f"\t\treturn new {cls}(new RpcClient(path, {{ ...options, interface: INTERFACE, version: VERSION }}));",
            "\t}"]
    for op in interface.ops.values():
        required = any(p.default is REQUIRED for p in op.params)
        args_type = f"{camel(op.name)}Args"
        args = f"args: {args_type}" + ("" if required else " = {}")
        headers = [f"{h}: args.{getattr(op, h)} ?? undefined" for h in ("key", "lane") if getattr(op, h)]
        options = "{ " + ", ".join([*headers, "...options"]) + " }" if headers else "options"
        out.append("")
        out += _ts_doc(op.doc, "\t")
        if op.tell:
            out += [f"\t{op.name}({args}, options: CallOptions = {{}}): Promise<void> {{",
                    f"\t\treturn this.rpc.tell({_q(op.name)}, args, {options});", "\t}"]
        elif op.feed:
            item = ts(op.returns)
            out += [f"\t{op.name}({args}, options: CallOptions = {{}}): Promise<RpcFeed<{item}>> {{",
                    f"\t\treturn this.rpc.feed({_q(op.name)}, args, {options}) as Promise<RpcFeed<{item}>>;", "\t}"]
        else:
            answer = ts(op.returns)
            out += [f"\t{op.name}({args}, options: CallOptions = {{}}): Promise<{answer}> {{",
                    f"\t\treturn this.rpc.call({_q(op.name)}, args, {options}) as Promise<{answer}>;", "\t}"]
    out.append("}")
    from .errors import KINDS
    mine = [k for k in interface.errors if k not in KINDS]
    out += ["", "/** Its own errors' kinds (beside rpc's: client.ts's RpcError.kind). */",
            "export const ERRORS = [" + ", ".join(_q(k) for k in mine) + "] as const;", ""]
    return "\n".join(out)


# -------------------------------------------------------------------------------------------- the files


def outputs(interface: Interface) -> Dict[str, str]:
    """{path: its text} of what the interface's "generated" names, beside its file."""
    where = cast(Dict[str, str], interface.data.get("generated") or {})
    base = os.path.dirname(interface.path or ".")
    out: Dict[str, str] = {}
    if where.get("python"):
        out[os.path.join(base, where["python"])] = python_made(interface)
    if where.get("typescript"):
        path = os.path.join(base, where["typescript"])
        out[path] = typescript_made(interface, path)
    return out


def main(argv: Sequence[str] = ()) -> int:
    argv = list(argv) or sys.argv[1:]
    check = "--check" in argv
    files = [a for a in argv if a != "--check"]
    if not files:
        print("usage: python -m galaxia.utils.rpc.generate <interface.json> ... [--check]", file=sys.stderr)
        return 2
    stale = False
    for name in files:
        interface = Interface.load(name)
        for path, text in outputs(interface).items():
            if check:
                try:
                    with open(path, encoding="utf-8") as fh:
                        now = fh.read()
                except FileNotFoundError:
                    now = None
                if now != text:
                    print(f"{path} is not what {name} makes: python -m galaxia.utils.rpc.generate {name}",
                          file=sys.stderr)
                    stale = True
            else:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)
                print(f"wrote {path}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
